/*
 * New question, from a document: give it a sheet of exercises, a chapter or notes, and its questions are listed on a
 * page of their own to choose from (pages/DocumentPage.tsx, agents/document_run.py). One button; what to make of the
 * document is asked, not required: left empty, it is every exercise in it.
 */
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, ApiError, documentApi, type DocumentRow, type MaterialItem } from "../api";
import { shortDate } from "../bankData";
import { base64Of } from "../chat/attachments";
import { hrefFor } from "../shell/pages";
import { Button, ErrorCard, Icon } from "./ui";

const TAKES = ".pdf,.docx,.txt,.md,.tex,.png,.jpg,.jpeg";
const NEW = "";

export function FromDocument({ bank, material, aiReady }: { bank: string; material: string | null; aiReady: boolean | null }) {
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState(material ?? NEW);
  const [mine, setMine] = useState<MaterialItem[]>([]);
  const [earlier, setEarlier] = useState<DocumentRow[]>([]);
  const [wish, setWish] = useState("");
  const [pages, setPages] = useState("");
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");
  const [over, setOver] = useState(false);
  useEffect(() => {
    api.materials(bank).then((r) => setMine(r.materials), () => setMine([]));
    documentApi.list(bank).then((r) => setEarlier(r.documents), () => setEarlier([]));
  }, [bank]);

  const take = (given: File | undefined) => {
    setProblem("");
    if (!given) return;
    if (!TAKES.split(",").some((end) => given.name.toLowerCase().endsWith(end))) {
      setProblem(`${given.name} isn't a file it can read. It takes PDF, Word (.docx), text, LaTeX, and photos (PNG or JPEG).`);
      return;
    }
    setFile(given);
    setName(NEW);
  };
  const start = async () => {
    setProblem("");
    try {
      let from = name;
      if (file) {
        setBusy("Opening the file…");
        from = (await api.addMaterial(bank, file.name, await base64Of(file), "private", true)).name;
        // Kept: if the reading is refused (too many pages), the file isn't sent again.
        setFile(null);
        setName(from);
      }
      setBusy("Starting…");
      const { run } = await documentApi.begin(bank, from, wish.trim(), pages.trim());
      navigate(hrefFor("document", { bank, run }));
    } catch (e) { setProblem(e instanceof ApiError ? e.detail : String(e)); setBusy(""); }
  };
  const chosen = file?.name ?? name.replace(/^(private|shared)\//, "");
  const why = aiReady === false ? "Reading a document needs an AI key" : chosen ? undefined : "Choose a document first";

  return (
    <>
      <section className="card card--pad-l stack-l" aria-label="The document">
        <div className={`doc-drop${over ? " is-over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files[0]); }}>
          <input ref={input} type="file" className="sr-only" tabIndex={-1} aria-hidden="true" accept={TAKES}
            onChange={(e) => { take(e.target.files?.[0]); e.target.value = ""; }} />
          {chosen ? <p className="row-s"><Icon name="file" /><b>{chosen}</b></p>
            : <p>Drop an exercise sheet, a chapter or your notes here.</p>}
          <Button icon="upload" size={chosen ? "sm" : undefined} kind={chosen ? "quiet" : "secondary"} onClick={() => input.current?.click()}>{chosen ? "Choose another" : "Choose a file"}</Button>
          {chosen ? null : <p className="small muted">PDF (scanned too), Word, text, LaTeX, or a photo.</p>}
          {!chosen && mine.length ? (
            <select className="select" aria-label="Or one of your materials" value="" onChange={(e) => { setFile(null); setName(e.target.value); setProblem(""); }}>
              <option value="">Or one of your materials…</option>
              {mine.map((m) => <option key={m.name} value={m.name}>{m.filename}{m.pages > 1 ? ` (${m.pages} pages)` : ""}</option>)}
            </select>
          ) : null}
        </div>
        <div className="field">
          <label className="label" htmlFor="doc-wish">What should it make?</label>
          <p className="hint">Leave it empty for the exercises in the document.</p>
          <input id="doc-wish" className="input" value={wish} onChange={(e) => setWish(e.target.value)} placeholder="Or, for example: ten short questions on what these pages explain" />
        </div>
        <div className="field">
          <label className="label" htmlFor="doc-pages">Pages</label>
          <input id="doc-pages" className="input doc-pages" value={pages} onChange={(e) => setPages(e.target.value)} placeholder="All, or 4-9" />
        </div>
      </section>
      {problem ? <ErrorCard title="We couldn't read the document." safe={problem} /> : null}
      <div className="spread">
        <p className="muted small" role={busy ? "status" : undefined}>{busy || "You see the questions it finds and choose. Nothing is written before that."}</p>
        <Button kind="primary" icon="bolt" disabled={!!why} reason={why} loading={!!busy} loadingLabel="Reading…" onClick={() => { void start(); }}>Find the questions</Button>
      </div>
      {earlier.length ? (
        <p className="small muted">Read before: {earlier.slice(0, 3).map((d, n) => (
          <span key={d.run}>{n ? " · " : ""}<Link to={hrefFor("document", { bank, run: d.run })}>{d.name}</Link> ({shortDate(d.created)})</span>
        ))}</p>
      ) : null}
    </>
  );
}
