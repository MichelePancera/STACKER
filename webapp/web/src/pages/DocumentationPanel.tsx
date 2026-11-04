/*
 * Pipeline › Reference pages (issue #13, step 7 of the plan of 2026-10-15; the Agents page's
 * Documentation tab until 2026-10-30, now a tab of its own in the Pipeline area):
 *
 *   /agents?agent=documentation&page=stack-docs/cheat-sheets/Authoring/Variables.md
 *
 * The agents' reference material (agents/reference_files.py): the cheat-sheets, the full STACK
 * documentation pages, the example questions. Any page can be changed for yourself (your copy is
 * kept on this computer and every assistant reads it instead; the "Your copy · differs from the
 * default · Back to default" mark, DefaultChip, takes it away), switched off (a blank copy: no
 * assistant sees it), or put back to the app's. You can also add a page of your own. No download
 * or upload here (Michele, 2026-10-15).
 *
 * The list is by path (about 240 pages), so its box finds a page by its title too: "CAS-enabled"
 * finds Authoring/CASText.md, whose title is "CASText (CAS-enabled text)" (the walk round of
 * 2026-10-30, V38). A page found by its title alone shows the title under its path, and a search
 * that finds nothing says so.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api, ApiError, type ReferenceFolder, type ReferencePage, type ReferencePageItem } from "../api";
import { DefaultChip } from "../components/DefaultChip";
import { Badge, Button, Dialog, ErrorCard, Icon, SkeletonRows, useToast } from "../components/ui";
import { useChat } from "../chat/useChat";
import { hrefFor } from "../shell/pages";

/* Who reads each folder, said under the editor. */
const READERS: Record<string, string> = {
  "stack-docs/cheat-sheets": "The Reference picker chooses among the cheat-sheets for each question, the AI author reads the chosen ones, and the Planner sees their names.",
  "stack-docs/on-demand": "The Planner and the AI author open this page by its path when they need the full documentation; the Guide and the Coordinator, when the app's documentation links to it.",
  "examples/on-demand": "The Planner and the AI author can open this example by its path.",
  "app": "The Guide, the Planner and the Coordinator read it when you ask about the app. The help site shows the app's own text, not your copy.",
};

const pageHref = (path: string) => hrefFor("documentation", {}, { page: path });

/* Whether `words` (lower case) are in a page's path, or in its title. */
const inPath = (p: ReferencePageItem, words: string) => p.path.toLowerCase().includes(words);
const inTitle = (p: ReferencePageItem, words: string) => (p.title ?? "").toLowerCase().includes(words);

export function DocumentationPanel({ onUnsaved }: { onUnsaved: (dirty: boolean) => void }) {
  const [params, setParams] = useSearchParams();
  const [folders, setFolders] = useState<ReferenceFolder[] | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [open, setOpen] = useState<ReferencePage | null>(null);
  const [draft, setDraft] = useState<string | null>(null);
  // The text the draft started from: Save sends it, so a change made meanwhile is refused, not overwritten.
  const [openedFrom, setOpenedFrom] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const show = useToast();
  const path = params.get("page") ?? "";

  const loadList = useCallback(() => {
    api.referencePages().then((r) => { setFailure(null); setFolders(r.folders); }, (e: ApiError) => setFailure(e));
  }, []);
  useEffect(loadList, [loadList]);
  // An assistant changed a page from the chat: read the list and the open page again.
  const chat = useChat();
  const changedFromChat = chat.sitting?.events.filter((e) => e.event === "instructions_changed").length ?? 0;
  useEffect(() => {
    if (!changedFromChat) return;
    loadList();
    // The open page is read again; a draft being typed stays (its Save then refuses to overwrite).
    if (path) api.referencePage(path).then(setOpen, () => undefined);
  }, [changedFromChat, loadList, path]);
  useEffect(() => {
    setDraft(null);
    setOpenedFrom(null);
    setProblem(null);
    if (!path) { setOpen(null); return; }
    api.referencePage(path).then(setOpen, (e: ApiError) => { setOpen(null); setProblem(e.detail); });
  }, [path]);

  const text = draft ?? open?.text ?? "";
  const unsaved = open !== null && draft !== null && draft !== open.text;
  useEffect(() => onUnsaved(unsaved), [unsaved, onUnsaved]);

  // The person's file changed: show the page as it now is, and its flags in the list.
  const showPage = (page: ReferencePage, message: string) => {
    setOpen(page);
    setDraft(null);
    setOpenedFrom(null);
    show(message, true);
    loadList();
  };
  const run = (call: () => Promise<void>) => {
    setBusy(true);
    setProblem(null);
    call().catch((e: ApiError) => setProblem(e.detail)).finally(() => setBusy(false));
  };
  const save = (value: string, message: string) => open && run(() =>
    api.saveReferencePage(open.path, value, openedFrom ?? open.text).then((p) => showPage(p, message)));
  const reset = () => open && run(() => api.resetReferencePage(open.path).then((r) => {
    if ("deleted" in r) { setOpen(null); setParams({ agent: "documentation" }, { replace: true }); show("Your page is deleted.", true); loadList(); }
    else showPage(r, "Back to the app's page.");
  }));

  // What the box finds: the pages with the words in their path or title, in the folders that have any.
  const words = filter.trim().toLowerCase();
  const shown = useMemo(() => (folders ?? [])
    .map((f) => ({ ...f, pages: f.pages.filter((p) => !words || inPath(p, words) || inTitle(p, words)) }))
    .filter((f) => !words || f.pages.length), [folders, words]);
  const folderOf = (p: string) => folders?.find((f) => p.startsWith(f.folder + "/"));
  const inFolder = (p: string) => { const f = folderOf(p); return f ? p.slice(f.folder.length + 1) : p; };

  if (failure) return <ErrorCard title="We couldn't list the reference pages." safe={<>{failure.detail}</>}
    actions={<Button size="sm" onClick={loadList}>Try again</Button>} />;
  if (!folders) return <SkeletonRows n={6} />;

  return (
    <>
      <p className="muted">The reference material the assistants read: the cheat-sheets, the full STACK documentation, the
        example questions and this app's own documentation. Change a page for yourself, switch it off, or add one of your own.</p>
      <div className="settings">
        <nav className="settings-nav agents-parts docs-nav" aria-label="Reference pages">
          <input className="input input--sm" type="search" placeholder="Find a page: title or path" aria-label="Find a page"
            value={filter} onChange={(e) => setFilter(e.target.value)} />
          <Button size="sm" kind="quiet" icon="plus" onClick={() => setAdding(true)}>Add a page</Button>
          {words && !shown.length ? <p className="muted small" role="status">No page has “{filter.trim()}” in its title or its path.</p> : null}
          {shown.map((f) => (
            <details key={f.folder} open={!!filter || folderOf(path)?.folder === f.folder || f.folder === "stack-docs/cheat-sheets"}>
              <summary className="agents-parts__group">{f.name} <span className="muted small">({f.pages.length})</span></summary>
              {f.pages.map((p) => (
                <Link key={p.path} to={pageHref(p.path)} replace aria-current={p.path === path ? "page" : undefined}
                  className="agents-parts__in-group" title={p.title || undefined}>
                  <span className="docs-nav__name">{inFolder(p.path)}
                    {words && !inPath(p, words) && inTitle(p, words) ? <><br /><span className="muted">{p.title}</span></> : null}</span>
                  {p.off ? <span className="muted small">off</span> : null}
                  {p.added ? <Badge tone="accent" plain>added</Badge> : p.changed && !p.off ? <Badge tone="accent" plain>yours</Badge> : null}
                </Link>
              ))}
            </details>
          ))}
        </nav>

        <section className="set-section card card--pad-l" aria-labelledby="doc-h">
          {!open ? (
            problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p>
              : <p className="muted">Choose a page on the left, or add one of your own.</p>
          ) : (
            <>
              <div className="spread">
                <h2 className="t-h3" id="doc-h">{inFolder(open.path)}</h2>
                {open.added ? <Badge tone="accent">Your page</Badge> : open.off ? <Badge tone="warning">Switched off</Badge>
                  : open.changed ? <DefaultChip changed onReset={reset} busy={busy} /> : <Badge plain>The app's</Badge>}
              </div>
              <p className="hint">{folderOf(open.path) ? READERS[folderOf(open.path)!.folder] : null}
                {open.off ? <> <b>Switched off:</b> no assistant sees it.</> : null}</p>
              <label className="sr-only" htmlFor="doc-text">{inFolder(open.path)}</label>
              <textarea id="doc-text" className="textarea textarea--code rules-text agents-part-text" rows={22} spellCheck={false}
                value={text} disabled={busy} onChange={(e) => {
                  setProblem(null);
                  if (openedFrom === null) setOpenedFrom(open.text);
                  setDraft(e.target.value);
                }} />
              {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
              <div className="spread">
                <div className="btn-group">
                  {open.off
                    ? <Button size="sm" kind="quiet" disabled={busy} onClick={reset}>Switch on</Button>
                    : <Button size="sm" kind="quiet" disabled={busy} onClick={() => save("", `${inFolder(open.path)} is switched off.`)}>Switch off</Button>}
                </div>
                <div className="btn-group">
                  {unsaved ? <Button kind="quiet" disabled={busy} onClick={() => { setProblem(null); setDraft(null); setOpenedFrom(null); }}>Discard changes</Button> : null}
                  {open.added ? <Button kind="quiet" icon="trash" disabled={busy} onClick={reset}>Delete</Button> : null}
                  <Button kind="primary" disabled={!unsaved} loading={busy} loadingLabel="Saving…"
                    onClick={() => save(text, `${inFolder(open.path)}: your copy is saved. The assistants read it from their next step.`)}>Save</Button>
                </div>
              </div>
              <p className="muted small">File: <code>reference/{open.path}</code></p>
            </>
          )}
        </section>
      </div>
      {adding ? <AddPage folders={folders} onClose={() => setAdding(false)}
        onAdded={(page) => { setAdding(false); loadList(); setParams({ agent: "documentation", page: page.path }, { replace: true }); show("Your page is added.", true); }} /> : null}
    </>
  );
}

/* A page of the person's own: which folder, its name (a path inside the folder), and its text. */
function AddPage({ folders, onClose, onAdded }: { folders: ReferenceFolder[]; onClose: () => void; onAdded: (page: ReferencePage) => void }) {
  const [folder, setFolder] = useState(folders[0]?.folder ?? "");
  const [name, setName] = useState("");
  const [text, setText] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const add = () => {
    setBusy(true);
    setProblem(null);
    api.addReferencePage(`${folder}/${name.trim().replace(/^\/+/, "")}`, text)
      .then(onAdded, (e: ApiError) => setProblem(e.detail)).finally(() => setBusy(false));
  };
  return (
    <Dialog title="Add a page" onClose={onClose}
      foot={<><Button onClick={onClose}>Cancel</Button><Button kind="primary" loading={busy} loadingLabel="Adding…"
        disabled={!name.trim() || !text.trim()} onClick={add}>Add the page</Button></>}>
      <div className="stack-s">
        <label className="stack-s"><span className="label">Folder</span>
          <select className="select" value={folder} onChange={(e) => setFolder(e.target.value)}>
            {folders.map((f) => <option key={f.folder} value={f.folder}>{f.name}</option>)}
          </select></label>
        <label className="stack-s"><span className="label">Name</span>
          <input className="input input--mono" value={name} placeholder="Authoring/My_sheet.md" onChange={(e) => setName(e.target.value)} />
          <span className="hint">A path inside the folder, ending in .md (or .xml for an example question).</span></label>
        <label className="stack-s"><span className="label">Text</span>
          <textarea className="textarea textarea--code" rows={10} value={text} onChange={(e) => setText(e.target.value)} />
          <span className="hint">For a cheat-sheet, start with a one-line summary: the Reference picker reads it to decide when it applies.</span></label>
        {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
      </div>
    </Dialog>
  );
}
