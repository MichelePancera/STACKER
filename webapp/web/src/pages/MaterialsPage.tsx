/*
 * Materials (mockup screens/materials.js; agents/materials.py):
 *
 *   /banks/<bank>/materials
 *
 * Notes, exercise sheets, a book as a PDF, a photo of a page: the files the person teaches
 * from. The assistants read them (search and read by page) to make a question from them or
 * change one to match. Two places (Michele, 2026-10-12):
 *   - Everyone on this bank: in the bank's materials/ folder, so collaborators get them
 *     through git. Adding or removing one is a commit to the bank on GitHub, at once.
 *   - Only you: on this computer. Private files show in every bank.
 * The person can read the exact text an assistant gets from each file, and search them
 * the way the assistants do (words, not meaning).
 *
 * Under Questions in the top bar (docs/ui_restructure.md 2.4 P15): they are the teacher's own
 * notes, met from the Questions head, New question and the chat's paperclip. Once files are in,
 * a Next bar offers what they are for: a question written with the AI from them (next/materials.json).
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { api, ApiError, type MaterialHit, type MaterialItem } from "../api";
import { base64Of } from "../chat/attachments";
import { NextSteps } from "../components/NextSteps";
import { BackLink, Badge, Button, Dialog, EmptyState, ErrorCard, Icon, SkeletonRows } from "../components/ui";
import { useScreen } from "../chat/useChat";
import { hrefFor, pageById } from "../shell/pages";
import { APP_NAME } from "../shell/appName";

type Scope = "private" | "shared";
type Adding = { id: number; filename: string; problem?: string };

const ACCEPT = ".pdf,.docx,.txt,.md,.tex,.png,.jpg,.jpeg";

function sizeWords(bytes: number): string {
  if (bytes < 1000) return `${bytes} bytes`;
  if (bytes < 1_000_000) return `${Math.round(bytes / 1000)} kB`;
  return `${(bytes / 1_000_000).toFixed(1)} MB`;
}

export function MaterialsPage() {
  const bank = useParams().bank ?? "";
  const [items, setItems] = useState<MaterialItem[] | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [scope, setScope] = useState<Scope>("private");
  const [adding, setAdding] = useState<Adding[]>([]);
  const [removing, setRemoving] = useState<MaterialItem | null>(null);
  const [removeBusy, setRemoveBusy] = useState(false);
  const [removeProblem, setRemoveProblem] = useState<string | null>(null);
  const [shown, setShown] = useState<string | null>(null);
  /* The files added since the person last pressed Add files (their names on disk too), for the Next bar. */
  const [added, setAdded] = useState<{ filename: string; name: string }[]>([]);
  const picker = useRef<HTMLInputElement>(null);
  const nextId = useRef(1);
  // Its name, as the Questions head and the back links call it.
  const name = pageById("materials").label;
  useEffect(() => { document.title = `${name} · ${APP_NAME}`; }, [name]);
  useScreen({ page: "materials", bank_name: bank });

  const load = useCallback(() => {
    api.materials(bank).then((r) => { setFailure(null); setItems(r.materials); }, (e: ApiError) => setFailure(e));
  }, [bank]);
  useEffect(load, [load]);

  const addFiles = (files: File[]) => {
    if (files.length) setAdded([]);
    for (const file of files) {
      const id = nextId.current++;
      setAdding((all) => [...all, { id, filename: file.name }]);
      base64Of(file)
        .then((data) => api.addMaterial(bank, file.name, data, scope))
        .then((made) => {
          setAdding((all) => all.filter((a) => a.id !== id));
          setAdded((all) => [...all, { filename: file.name, name: made.name }]);
          load();
        },
          (e: unknown) => setAdding((all) => all.map((a) => a.id === id
            ? { ...a, problem: e instanceof ApiError ? e.detail : "The file couldn't be read in this browser." } : a)));
    }
  };

  const confirmRemove = () => {
    if (!removing) return;
    setRemoveBusy(true);
    setRemoveProblem(null);
    const gone = removing.name;
    api.removeMaterial(bank, gone).then(() => {
      setRemoveBusy(false);
      setRemoving(null);
      setAdded((all) => all.filter((a) => a.name !== gone));
      load();
    }, (e: ApiError) => { setRemoveBusy(false); setRemoveProblem(e.detail); });
  };

  const shared = (items ?? []).filter((m) => m.scope === "shared");
  const mine = (items ?? []).filter((m) => m.scope === "private");

  return (
    <div className="page page--narrow stack-l">
      <BackLink to={hrefFor("questions", { bank })} label={pageById("questions").label} />
      <div className="page-head">
        <div className="page-head__title">
          <h1 className="t-h1">{name}</h1>
          <p className="muted prose">Notes and exercise sheets you teach from. The assistants can read them: ask
            “make a question from exercise 3 of chapter 9”, or pick a file with <Icon name="book" /> beside the message box.</p>
        </div>
      </div>

      <section className="card card--pad-l stack" aria-label="Add files">
        <fieldset className="stack-s mat-scope">
          <legend className="label">Who sees the files you add</legend>
          <label className="check"><input type="radio" name="scope" checked={scope === "private"} onChange={() => setScope("private")} />
            <span><b>Only you</b> <span className="muted small">· kept on this computer, in every bank</span></span></label>
          <label className="check"><input type="radio" name="scope" checked={scope === "shared"} onChange={() => setScope("shared")} />
            <span><b>Everyone on {bank}</b> <span className="muted small">· shared at once with everyone who works on this bank</span></span></label>
        </fieldset>
        <div className="spread">
          <p className="hint">PDF, Word (.docx), text (.txt, .md, .tex) or images. When you add an image, the AI reads it into text: like a chat message, that is paid from your AI account.</p>
          <input ref={picker} type="file" className="sr-only" tabIndex={-1} aria-hidden="true" multiple accept={ACCEPT}
            onChange={(e) => { addFiles(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
          {/* Filled until files are in: then the Next bar's step is the one filled button. */}
          <Button kind={added.length ? "secondary" : "primary"} icon="upload" onClick={() => picker.current?.click()}>Add files</Button>
        </div>
        {adding.map((a) => a.problem ? (
          <ErrorCard key={a.id} title={`${a.filename} wasn't added.`} safe={<>{a.problem}</>}
            actions={<Button size="sm" kind="quiet" onClick={() => setAdding((all) => all.filter((x) => x.id !== a.id))}>Dismiss</Button>} />
        ) : (
          <p key={a.id} className="row-s small" role="status"><span className="pulse pulse--live" aria-hidden="true" />Adding {a.filename}…</p>
        ))}
      </section>

      {/* Once every file in flight is in (one that failed says so above, and doesn't hold the bar back). */}
      {added.length && !adding.some((a) => !a.problem) ? (
        // One file: New question opens with it picked. Several: New question, to pick from them there.
        added.length === 1
          ? <NextSteps page="materials" state="added_one" vars={{ file: added[0].filename }} params={{ bank }}
              on={{ questions_from_it: hrefFor("new_question", { bank }, { way: "document", material: added[0].name }) }} />
          : <NextSteps page="materials" state="added_some" vars={{ count: added.length }} params={{ bank }}
              on={{ write_with_ai: hrefFor("new_question", { bank }, { way: "ai" }) }} />
      ) : null}

      {failure ? <ErrorCard title="We couldn't read your materials." safe={<>{failure.detail}</>}
        actions={<Button size="sm" onClick={load}>Try again</Button>} /> : null}

      {items === null && !failure ? <SkeletonRows n={3} /> : null}
      {items && !items.length ? (
        <EmptyState title="No materials yet."
          text="Add the notes or exercise sheets you teach from, then have questions made from them." />
      ) : null}

      {items && items.length ? <MaterialSearch bank={bank} /> : null}

      {[["Everyone on this bank", shared], ["Only you", mine]].map(([title, list]) => (list as MaterialItem[]).length ? (
        <section key={title as string} className="stack-s" aria-label={title as string}>
          <h2 className="t-h3">{title as string}</h2>
          <div className="card mat-list">
            {(list as MaterialItem[]).map((m) => (
              <div key={m.name} className="mat-row">
                <div className="mat-row__main">
                  <span className="mat-row__name"><Icon name="file" /><span>{m.filename}</span></span>
                  <span className="muted small">{m.pages} page{m.pages === 1 ? "" : "s"} · {sizeWords(m.size)}</span>
                </div>
                {m.state === "ready" ? <Badge tone="success">Ready</Badge>
                  : m.state === "no_text" ? <Badge tone="warning">No text found</Badge>
                  : <Badge tone="danger">Can't be read</Badge>}
                <div className="btn-group">
                  <Button size="sm" kind="quiet" expanded={shown === m.name} onClick={() => setShown(shown === m.name ? null : m.name)}>
                    {shown === m.name ? "Hide text" : "Show text"}</Button>
                  <Link className="btn btn--sm" to={hrefFor("new_question", { bank }, { way: "document", material: m.name })}>Make questions from this</Link>
                  <Button size="sm" kind="quiet" icon="trash" label={`Remove ${m.filename}`} onClick={() => { setRemoveProblem(null); setRemoving(m); }}>Remove</Button>
                </div>
                {m.state === "no_text" ? (
                  <p className="small muted mat-row__note">This looks like scanned pages: a Claude model can still make questions from them, but in a conversation the assistants can't read them.</p>
                ) : null}
                {shown === m.name ? <MaterialText bank={bank} name={m.name} /> : null}
              </div>
            ))}
          </div>
        </section>
      ) : null)}

      {removing ? (
        <Dialog title={`Remove ${removing.filename}?`} onClose={() => setRemoving(null)} alert
          foot={<>
            <Button onClick={() => setRemoving(null)} disabled={removeBusy}>Keep it</Button>
            <Button kind="danger" loading={removeBusy} loadingLabel="Removing…" onClick={confirmRemove}>Remove</Button>
          </>}>
          <p>{removing.scope === "shared"
            ? <>It is removed from {bank} on GitHub, for everyone working on the bank. The bank's history keeps the old copy.</>
            : <>It is deleted from this computer. The assistants can't read it any more.</>}</p>
          {removeProblem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{removeProblem}</span></p> : null}
        </Dialog>
      ) : null}
    </div>
  );
}

/* The exact text the assistants read from one material, page by page (the first pages; the rest on request). */
function MaterialText({ bank, name }: { bank: string; name: string }) {
  const [pages, setPages] = useState<string[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [count, setCount] = useState(3);
  useEffect(() => {
    api.materialText(bank, name).then((r) => setPages(r.pages), (e: ApiError) => setProblem(e.detail));
  }, [bank, name]);
  if (problem) return <p className="field-error mat-row__text" role="alert"><Icon name="alert" /><span>{problem}</span></p>;
  if (!pages) return <p className="muted small mat-row__text" role="status">Reading…</p>;
  return (
    <div className="mat-row__text stack-s">
      <p className="hint">What the assistants read from this file.</p>
      {pages.slice(0, count).map((page, i) => (
        <div key={i} className="thinking__text"><b className="small">Page {i + 1}</b>{"\n"}{page || "(no text on this page)"}</div>
      ))}
      {pages.length > count ? <Button size="sm" kind="quiet" onClick={() => setCount(count + 10)}>Show more pages ({pages.length - count} left)</Button> : null}
    </div>
  );
}

/* Search the materials the way the assistants do: words, not meaning. */
function MaterialSearch({ bank }: { bank: string }) {
  const [q, setQ] = useState("");
  const [result, setResult] = useState<{ total: number; hits: MaterialHit[]; q: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const run = () => {
    if (!q.trim()) return;
    setBusy(true);
    api.searchMaterials(bank, q).then((r) => { setResult({ ...r, q: q.trim() }); setBusy(false); }, () => setBusy(false));
  };
  return (
    <section className="stack-s" aria-label="Search">
      <div className="toolbar" role="search">
        <label className="sr-only" htmlFor="mat-search">Search your materials</label>
        <input id="mat-search" className="input" type="search" value={q} placeholder="Search your materials (words, not meaning)"
          onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") run(); }} />
        <Button onClick={run} loading={busy} loadingLabel="Searching…">Search</Button>
      </div>
      <p className="live-status" role="status">{result ? `${result.total} page${result.total === 1 ? "" : "s"} found.` : ""}</p>
      {result ? (
        <div className="card mat-hits">
          <p className="small"><b>{result.total ? `${result.total} page${result.total === 1 ? "" : "s"}` : "No page"}</b> mention{result.total === 1 ? "s" : ""} “{result.q}”</p>
          {result.hits.map((h, i) => (
            <div key={i} className="search-hit">
              <span className="small"><b>{h.name.replace(/^(shared|private)\//, "")}</b> · page {h.page}</span>
              <span className="small muted">…{h.excerpt}…</span>
            </div>
          ))}
        </div>
      ) : null}
    </section>
  );
}
