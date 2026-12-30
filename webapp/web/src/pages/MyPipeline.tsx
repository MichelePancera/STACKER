/*
 * A person's own pipelines, on the Assistants page (agents/my_pipelines.py; Michele, 2026-12-29: "pipelines as
 * editable as possible, creating new ones, and saveable").
 *
 * One way in: Make a copy of one that works, and change the copy where you see it: its name and words (OwnWords), each
 * assistant's switch, model and effort in its box (OwnPicks), how it plans and builds under the boxes (OwnSettings),
 * and what an assistant is told on Instructions (AgentsPage with ?pipeline=). Each change is saved at once, and only
 * when a build could run it: the server reads it back, and its reason shows by what was changed. Save as a file and
 * Bring one in carry a pipeline to another computer or person.
 */
import { ModelOptions } from "../components/ModelOptions";
import { useRef, useState, type ChangeEvent } from "react";
import { ApiError, pipelineApi, type AssistantModel, type Bank, type ReaderTried, type PipelineChange, type OwnReader, type PipelineOption, type PipelineSetting, type PipelineView } from "../api";
import { LIGHTNING, pickMode, pickedMode } from "../components/Modes";
import { useBankQuestions, useBanks } from "../bankData";
import { Button, Dialog, Icon, useToast } from "../components/ui";
import type { Assistants } from "../settings/assistants";

/* Save one change; the page then shows what the server kept. */
export type ChangeIt = (changes: PipelineChange) => Promise<void>;

/* Put a file of text in the person's downloads. */
function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/* What can be done with the pipeline shown, whoever's it is. `use`: make it the one in use. */
export function PipelineActions({ pipeline, inUse, using, use, opened, removed }: {
  pipeline: PipelineView; inUse: string; using: boolean; use: (name: string) => Promise<void> | void;
  opened: (name: string) => void; removed: () => void;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState("");
  const [asking, setAsking] = useState(false);
  const [problem, setProblem] = useState("");
  const run = (what: string, work: () => Promise<void>) => {
    setBusy(what);
    setProblem("");
    work().catch((e: ApiError) => setProblem(e.detail)).finally(() => setBusy(""));
  };
  const copy = () => run("copy", async () => {
    const made = await pipelineApi.copy(pipeline.name);
    toast(`${made.title} is yours: change anything in it.`, true);
    opened(made.name);
  });
  const save = () => run("save", async () => download(`${pipeline.name}.pipeline.json`, await pipelineApi.file(pipeline.name)));
  const remove = () => run("remove", async () => {
    setAsking(false);
    if (pipeline.in_use) await use("standard");
    if (pickedMode() === pipeline.name) pickMode(LIGHTNING);
    await pipelineApi.remove(pipeline.name);
    toast(`${pipeline.title} is deleted.`, true);
    removed();
  });
  return (
    <>
      <div className="row-s">
        {pipeline.in_use ? null : (
          <Button size="sm" kind="primary" loading={using} loadingLabel="Saving…" onClick={() => void use(pipeline.name)}>Use this one</Button>
        )}
        <Button size="sm" icon="copy" loading={busy === "copy"} loadingLabel="Copying…" onClick={copy}>
          {pipeline.ours ? "Make a copy to change" : "Make a copy"}</Button>
        {/* What it adds is at the foot of a long page, under the drawing, where two testers never got (T12, 2026-12-29). */}
        {pipeline.ours || pipeline.kind === "analysis" ? null : <Button size="sm" icon="plus" onClick={toReaders}>Add an assistant</Button>}
        {pipeline.ours ? null : <>
          <Button size="sm" kind="quiet" icon="download" loading={busy === "save"} onClick={save}>Save as a file</Button>
          <Button size="sm" kind="quiet" icon="trash" loading={busy === "remove"} onClick={() => setAsking(true)}>Delete</Button>
        </>}
        <span className="muted small">{pipeline.in_use
          ? "In use: what is planned is planned and built this way."
          : `Not in use: new questions use ${inUse}.`}</span>
      </div>
      {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
      {asking ? (
        <Dialog alert title={`Delete ${pipeline.title}?`} onClose={() => setAsking(false)}
          foot={<><Button onClick={() => setAsking(false)}>Cancel</Button><Button kind="danger" onClick={remove}>Delete it</Button></>}>
          <p>Its models, settings and instructions are deleted from this computer. Save it as a file first if you may want it back.
            Your questions stay as they are.{pipeline.in_use ? " Careful will be the one in use." : ""}</p>
        </Dialog>
      ) : null}
    </>
  );
}

/* Bring one in: a pipeline somebody saved as a file. It isn't used until the person says so. Said to be in the works: nobody
   has such a file yet but who saved one here (Michele, 2026-12-30: "no one has one in our format"). */
export function BringIn({ opened }: { opened: (name: string) => void }) {
  const file = useRef<HTMLInputElement>(null);
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const [problem, setProblem] = useState("");
  const picked = (e: ChangeEvent<HTMLInputElement>) => {
    const chosen = e.target.files?.[0];
    e.target.value = "";
    if (!chosen) return;
    setBusy(true);
    setProblem("");
    chosen.text().then((text) => pipelineApi.bringIn(text)).then((made) => {
      toast(`${made.title} is here. ${made.left_out || "Look at it, then use it."}`, true);
      opened(made.name);
    }).catch((e: ApiError) => setProblem(e.detail)).finally(() => { setBusy(false); setAsking(false); });
  };
  return (
    <span className="pipe-bring">
      <Button size="sm" kind="quiet" icon="upload" onClick={() => setAsking(true)}>Bring one in…</Button>
      <span className="in-works">In the works</span>
      {asking ? (
        <Dialog title="Bring in somebody's way of working" onClose={() => setAsking(false)}
          foot={<><Button onClick={() => setAsking(false)}>Close</Button>
            <Button icon="upload" loading={busy} loadingLabel="Opening…" onClick={() => file.current?.click()}>Open a saved file</Button></>}>
          <div className="stack-s">
            <p><span className="in-works">In the works</span> You will choose here from pipelines that colleagues and other groups share. There is no such list yet.</p>
            <p>What works today: a pipeline saved from this app, with <b>Save as a file</b> on a copy of your own, opens here or on a colleague's computer. No other kind of file does.</p>
          </div>
        </Dialog>
      ) : null}
      <input ref={file} type="file" accept=".json,application/json" aria-label="A pipeline saved as a file" hidden onChange={picked} />
      {problem ? <span className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></span> : null}
    </span>
  );
}

/* A box that is saved on leaving it with something new in it, or on Enter. */
function SavedInput({ value, label, onSave, long, type = "text", min, max }: {
  value: string; label: string; onSave: (value: string) => void; long?: boolean; type?: string; min?: number; max?: number;
}) {
  const [text, setText] = useState<string | null>(null);
  const save = () => { if (text !== null && text.trim() !== value) onSave(text.trim()); setText(null); };
  const shared = { "aria-label": label, value: text ?? value, onBlur: save };
  return long
    ? <textarea className="textarea" rows={2} {...shared} onChange={(e) => setText(e.target.value)} />
    : <input className="input" type={type} min={min} max={max} {...shared} onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />;
}

/* Its name and what it is for: the words the choice of how to work shows (components/Modes.tsx). */
export function OwnWords({ pipeline, change }: { pipeline: PipelineView; change: ChangeIt }) {
  return (
    <div className="pipe-words">
      <SavedInput key={`t${pipeline.name}`} label="Its name" value={pipeline.title} onSave={(title) => void change({ title })} />
      <SavedInput key={`d${pipeline.name}`} long label="What it is for" value={pipeline.description} onSave={(description) => void change({ description })} />
    </div>
  );
}

/*
 * One assistant in a pipeline: what this pipeline says, and "as usual" (the person's own settings) where it says
 * nothing. In one of ours that has its own models, the same shown and not changed.
 */
export function OwnPicks({ agent, name, canSwitchOff, pipeline, models, assistants, change }: {
  agent: string; name: string; canSwitchOff: boolean; pipeline: PipelineView; models: AssistantModel[];
  assistants: Assistants; change: ChangeIt;
}) {
  const own = pipeline.assistants[agent] ?? {};
  const usual = assistants.row(agent);
  const model = models.find((m) => m.id === own.model);
  const efforts = (model ?? models.find((m) => m.id === usual?.model))?.efforts ?? ["low", "medium", "high"];
  const on = own.on ?? usual?.enabled ?? true;
  const set = (choice: PipelineChange["assistants"] extends Record<string, infer C> | undefined ? C : never) =>
    void change({ assistants: { [agent]: choice } });
  return (
    <>
      <div className="pipe-node__picks">
        <select className="select input--sm" aria-label={`${name}: model in this pipeline`} value={own.model ?? ""}
          onChange={(e) => set({ model: e.target.value || null })}>
          <option value="">Model: as usual{usual ? ` (${assistants.modelName(usual.model)})` : ""}</option>
          <ModelOptions models={models} chosen={own.model ?? undefined} off={(m) => (m.ready ? "" : "no key yet")} />
        </select>
        {efforts.length ? (
          <select className="select input--sm" aria-label={`${name}: thinking effort in this pipeline`} value={own.effort ?? ""}
            onChange={(e) => set({ effort: e.target.value || null })}>
            <option value="">{own.model ? "Effort: the model's own" : `Effort: as usual${usual?.efforts.length ? ` (${usual.effort})` : ""}`}</option>
            {efforts.map((level) => <option key={level} value={level}>{level}</option>)}
          </select>
        ) : null}
      </div>
      {model && !model.ready ? <p className="small muted">No key for {model.name} here: it runs on your usual model.</p> : null}
      {canSwitchOff ? (
        <button type="button" role="switch" aria-checked={on} className="switch" aria-label={`${name} in this pipeline`} onClick={() => set({ on: !on })}>
          <span className="switch__track" aria-hidden="true" /><span className="small">{on ? "On" : "Off"}</span>
        </button>
      ) : null}
    </>
  );
}

/* One of ours with models of its own: said in its box, where a click would change them for everything else. */
export function TheirPicks({ agent, pipeline, models }: { agent: string; pipeline: PipelineView; models: AssistantModel[] }) {
  const own = pipeline.assistants[agent];
  if (!own) return null;
  const said = [own.model ? models.find((m) => m.id === own.model)?.name ?? own.model : "", own.effort, own.on === false ? "off" : ""].filter(Boolean);
  return <p className="small pipe-node__role">In this pipeline: {said.join(", ")}</p>;
}

/* How it plans, builds and checks: every setting its blocks have, each saved as it is changed. */
export function OwnSettings({ pipeline, models, change }: { pipeline: PipelineView; models: AssistantModel[]; change: ChangeIt }) {
  const edit = pipeline.edit;
  if (!edit) return null;
  const blocks = ([["analyze", "Analysing"], ["plan", "Planning"], ["build", "Building"]] as const).filter(([at]) => edit[at].length);
  const names = (options: PipelineOption[], toggled: string, wantOn: boolean) =>
    options.filter((o) => (o.name === toggled ? !o.on : o.on) === wantOn).map((o) => o.name);
  return (
    <section className="stack" aria-labelledby="own-h">
      <h2 className="t-h3" id="own-h">Change how it works</h2>
      <p className="muted small">Saved as you change it. The next question it builds follows it.</p>
      {blocks.length ? (
        <div className="pipe-how">
          {blocks.map(([at, heading]) => (
            <article key={at} className="card stack-s" aria-label={`${heading}: settings`}>
              <h3 className="pipe-how__h">{heading}</h3>
              {edit[at].map((s) => <Setting key={s.name} setting={s} models={models} onSave={(value) => void change({ [at]: { [s.name]: value } })} />)}
            </article>
          ))}
        </div>
      ) : null}
      {pipeline.kind === "analysis" ? null : <Readers pipeline={pipeline} change={change} />}
      {edit.tools.length ? <Switches title="Code between the assistants" says="No model and no cost: code that finds, mends or checks what they write."
        options={edit.tools} toggle={(name) => void change({ tools: names(edit.tools, name, true) })} /> : null}
      {edit.rules.length ? <Switches title="House rules" says="Checks of what makes a good question. One switched off isn't checked, and the review says so."
        options={edit.rules} toggle={(name) => void change({ steps_off: names(edit.rules, name, false) })} /> : null}
      <p className="muted small">To plan or build another way altogether, make a copy of the pipeline that does.
        {pipeline.folder ? <> This one is kept in <code>{pipeline.folder}</code>.</> : null}</p>
    </section>
  );
}

/*
 * Readers of the person's own: an assistant they add (a blind tester wanted one that "can refuse language too hard for my
 * pupils", 2026-12-29). A new one is kept here until it has a name and something to look for; then it is saved.
 */
const MOST_READERS = 4;   // agents/pipelines.py's
const READERS = "own-readers", ADD_READER = "add-reader";

function toReaders() {
  document.getElementById(READERS)?.scrollIntoView({ block: "center" });
  document.getElementById(ADD_READER)?.querySelector("button")?.click();   // its form open, the cursor in its name
}

function Readers({ pipeline, change }: { pipeline: PipelineView; change: ChangeIt }) {
  const readers = pipeline.readers ?? [];
  const [fresh, setFresh] = useState<OwnReader | null>(null);
  const save = (at: number, now: Partial<OwnReader>) => void change({ readers: readers.map((r, i) => (i === at ? { ...r, ...now } : r)) });
  const add = () => {
    if (!fresh) return;
    void change({ readers: [...readers, { name: fresh.name.trim(), looks_for: fresh.looks_for.trim() }] }).then(() => setFresh(null));
  };
  return (
    <section id={READERS} className="card stack-s" aria-label="Your own readers">
      <h3 className="pipe-how__h">Your own readers</h3>
      <p className="muted small">An assistant you add. It reads every question that passes STACK as a student would, looks for what you say here,
        and what it finds shows in the review, under its name: it advises, you decide. For something the AI author should do from the start, change its instructions instead.</p>
      {readers.map((r, at) => (
        <div key={`${at}${r.name}`} className="pipe-words">
          <SavedInput label={`Reader ${at + 1}: name`} value={r.name} onSave={(name) => save(at, { name })} />
          <SavedInput long label={`Reader ${at + 1}: what it looks for`} value={r.looks_for} onSave={(looks_for) => save(at, { looks_for })} />
          <TryReader reader={r} />
          <div><Button size="sm" kind="quiet" icon="trash" onClick={() => void change({ readers: readers.filter((_, i) => i !== at) })}>Remove {r.name}</Button></div>
        </div>
      ))}
      {fresh ? (
        <div className="pipe-words">
          <input className="input" autoFocus aria-label="New reader: name" placeholder="Its name: Plain language" value={fresh.name}
            onChange={(e) => setFresh({ ...fresh, name: e.target.value })} />
          <textarea className="textarea" rows={3} aria-label="New reader: what it looks for"
            placeholder="What it looks for: words or sentences a 14-year-old wouldn't understand, in the text and in the feedback."
            value={fresh.looks_for} onChange={(e) => setFresh({ ...fresh, looks_for: e.target.value })} />
          <div className="row-s">
            <Button size="sm" kind="primary" disabled={!fresh.name.trim() || !fresh.looks_for.trim()} onClick={add}>Add this reader</Button>
            <Button size="sm" kind="quiet" onClick={() => setFresh(null)}>Cancel</Button>
          </div>
        </div>
      ) : readers.length < MOST_READERS ? (
        <div id={ADD_READER}><Button size="sm" icon="plus" onClick={() => setFresh({ name: "", looks_for: "" })}>Add a reader</Button></div>
      ) : null}
    </section>
  );
}

/* A reader on a question already in a bank, now: whether its words do what they should, before a build. */
function TryReader({ reader }: { reader: OwnReader }) {
  const { banks } = useBanks();
  const [open, setOpen] = useState(false);   // the banks' questions are read once it is opened
  if (!banks?.length) return null;
  return (
    <details onToggle={(e) => { if (e.currentTarget.open) setOpen(true); }}>
      <summary className="small">Try {reader.name} on a question</summary>
      {open ? <TryOn reader={reader} banks={banks} /> : null}
    </details>
  );
}

function TryOn({ reader, banks }: { reader: OwnReader; banks: Bank[] }) {
  const [bank, setBank] = useState(banks[0].name);
  const { listing } = useBankQuestions(bank);
  const [path, setPath] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [tried, setTried] = useState<ReaderTried | null>(null);
  const questions = listing?.questions ?? [];
  const go = () => {
    setBusy(true); setProblem(""); setTried(null);
    pipelineApi.tryReader(bank, path || questions[0].path, { name: reader.name, looks_for: reader.looks_for })
      .then(setTried, (e: ApiError) => setProblem(e.detail)).finally(() => setBusy(false));
  };
  return (
      <div className="stack-s">
        <div className="row-s">
          {banks.length > 1 ? (
            <select className="select input--sm" aria-label="The bank" value={bank} onChange={(e) => { setBank(e.target.value); setPath(""); }}>
              {banks.map((b) => <option key={b.name}>{b.name}</option>)}
            </select>) : null}
          <select className="select input--sm" aria-label="The question" value={path || questions[0]?.path || ""} onChange={(e) => setPath(e.target.value)}>
            {questions.map((q) => <option key={q.path} value={q.path}>{q.title}</option>)}
          </select>
          <Button size="sm" kind="primary" loading={busy} loadingLabel="Reading it…" disabled={!questions.length} onClick={go}>Try it</Button>
          <span className="muted small">One AI call, up to a minute. Nothing is changed.</span>
        </div>
        <div role="status" className="stack-xs small">
          {tried ? tried.silent ? <p>It didn't answer: {tried.silent}. Try again.</p>
            : tried.findings.length ? <>
              <p><b>{reader.name} found {tried.findings.length === 1 ? "one thing" : `${tried.findings.length} things`}:</b></p>
              <ul>{tried.findings.map((f, i) => <li key={i}>{f.answers ? <>Typing {f.answers}. </> : null}{f.saw} <b>{f.says}</b></li>)}</ul>
            </> : <p><b>{reader.name} found nothing to say about this question.</b></p> : null}
          {tried && tried.cost_usd ? <p className="muted">It cost ${tried.cost_usd.toFixed(tried.cost_usd < 0.01 ? 4 : 2)}.</p> : null}
        </div>
        {problem ? <p className="field-error small" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
      </div>
  );
}

function Setting({ setting: s, models, onSave }: { setting: PipelineSetting; models: AssistantModel[]; onSave: (value: unknown) => void }) {
  if (s.kind === "flag") {
    return <label className="check"><input type="checkbox" checked={!!s.value} onChange={() => onSave(!s.value)} /> <span>{s.label}</span></label>;
  }
  if (s.kind === "types") {
    const chosen = s.value as string[];
    return (
      <fieldset className="pipe-set"><legend>{s.label}</legend>
        <div className="row-s">
          {(s.choices as string[]).map((t) => (
            <label key={t} className="check"><input type="checkbox" checked={chosen.includes(t)}
              onChange={() => onSave((s.choices as string[]).filter((c) => (c === t ? !chosen.includes(t) : chosen.includes(c))))} /> <span>{t}</span></label>
          ))}
        </div>
      </fieldset>
    );
  }
  if (s.kind === "models") {
    const chosen = s.value as string[];
    return (
      <fieldset className="pipe-set"><legend>{s.label}</legend>
        <div className="row-s">
          {chosen.map((id) => (
            <button key={id} type="button" className="mode" title="Take it off" onClick={() => onSave(chosen.filter((c) => c !== id))}>
              {models.find((m) => m.id === id)?.name ?? id} ×</button>
          ))}
          <select className="select input--sm" aria-label={`${s.label}: add one`} value="" onChange={(e) => onSave([...chosen, e.target.value])}>
            <option value="">{chosen.length ? "Then…" : "None. Add one…"}</option>
            {models.filter((m) => m.ready && !chosen.includes(m.id)).map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        </div>
      </fieldset>
    );
  }
  return (
    <label className="pipe-set pipe-set--line"><span>{s.label}</span>
      {s.kind === "block" ? (
        <select className="select input--sm" value={String(s.value)} onChange={(e) => onSave(e.target.value)}>
          {(s.choices as { name: string; title: string }[]).map((c) => <option key={c.name} value={c.name}>{c.title}</option>)}
        </select>
      ) : <SavedInput label={s.label} type="number" min={s.kind === "count" ? 0 : 1} max={s.kind === "count" ? 50 : 10} value={String(s.value)}
        onSave={(value) => onSave(Number(value))} />}
    </label>
  );
}

function Switches({ title, says, options, toggle }: { title: string; says: string; options: PipelineOption[]; toggle: (name: string) => void }) {
  return (
    <details className="stack-s pipe-fold">
      <summary><h3 className="pipe-how__h">{title} <span className="muted">({options.filter((o) => o.on).length} of {options.length} on)</span></h3></summary>
      <p className="muted small">{says}</p>
      <div className="pipe-code">
        {options.map((o) => (
          <label key={o.name} className="check pipe-code__row"><input type="checkbox" checked={o.on} onChange={() => toggle(o.name)} />
            <span><b>{o.title}</b><br /><span className="muted small">{o.what}</span></span></label>
        ))}
      </div>
    </details>
  );
}
